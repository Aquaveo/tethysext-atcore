"""
********************************************************************************
* Name: spatial_condor_job_mwv_tests.py
* Author: mlebaron
* Created On: August 16, 2019
* Copyright: (c) Aquaveo 2019
********************************************************************************
"""
import os
import shutil
from unittest import mock
from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpRequest, HttpResponseRedirect
from tethys_sdk.base import TethysAppBase
from tethys_apps.base.workspace import TethysWorkspace
from tethysext.atcore.controllers.app_users.mixins import AppUsersViewMixin
from tethysext.atcore.controllers.map_view import MapView
from tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv import SpatialCondorJobMWV
from tethysext.atcore.controllers.resource_workflows.mixins import WorkflowViewMixin
from tethysext.atcore.controllers.resource_workflows.workflow_view import ResourceWorkflowView
from tethysext.atcore.models.resource_workflow_steps.spatial_dataset_rws import SpatialDatasetRWS
from tethysext.atcore.models.app_users import Resource, ResourceWorkflow, ResourceWorkflowStep
from tethysext.atcore.services.map_manager import MapManagerBase
from tethysext.atcore.services.workflow_manager.condor_workflow_manager import ResourceWorkflowCondorJobManager
from tethysext.atcore.tests.factories.django_user import UserFactory
from tethysext.atcore.tests.integrated_tests.controllers.resource_workflows.workflow_view_test_case import \
    WorkflowViewTestCase
from tethysext.atcore.tests.utilities.sqlalchemy_helpers import setup_module_for_sqlalchemy_tests, \
    tear_down_module_for_sqlalchemy_tests


def setUpModule():
    setup_module_for_sqlalchemy_tests()


def tearDownModule():
    tear_down_module_for_sqlalchemy_tests()


class SpatialCondorJobMwvTests(WorkflowViewTestCase):

    def setUp(self):
        super().setUp()

        tests_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))))
        self.working_dir_path = os.path.join(tests_dir, 'files', 'working_dir')

        self.user = mock.MagicMock()
        self.request = mock.MagicMock(spec=HttpRequest, user=self.user)
        self.request.GET = {}
        self.request.POST = {}
        self.request.path = './path'
        self.request.method = 'POST'
        self.map_view = mock.MagicMock(spec=MapView)
        self.map_view.layers = []
        self.context = {
            'map_view': self.map_view,
            'layer_groups': []
        }
        self.resource = mock.MagicMock(spec=Resource)
        self.current_url = './current'
        self.next_url = './next'
        self.prev_url = './prev'

        self.resource.id = 12345
        self.step = SpatialDatasetRWS(
            geoserver_name='geo_server',
            map_manager=mock.MagicMock(),
            spatial_manager=mock.MagicMock(),
            name='name1',
            help='help1',
            order=1,
            options={}
        )
        self.workflow.steps.append(self.step)

        self.session.commit()

        message_patcher = mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.messages')  # noqa: E501
        self.mock_message = message_patcher.start()
        self.addCleanup(message_patcher.stop)

        get_step_patcher = mock.patch.object(WorkflowViewMixin, 'get_step')
        self.mock_get_step = get_step_patcher.start()
        self.addCleanup(get_step_patcher.stop)
        self.mock_get_step.return_value = self.step

        active_role_patcher = mock.patch.object(ResourceWorkflowView, 'user_has_active_role')
        self.mock_active_role = active_role_patcher.start()
        self.addCleanup(active_role_patcher.stop)
        self.mock_active_role.return_value = True

    def tearDown(self):
        super().tearDown()

        if os.path.exists(self.working_dir_path):
            shutil.rmtree(self.working_dir_path)

    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch.object(MapView, 'get_map_manager')
    def test_process_step_options(self, mock_get_map_manager, _):
        map_view = MapView()
        mock_get_map_manager.return_value = map_view
        instance = SpatialCondorJobMWV()
        instance.map_type = 'tethys_map_view'
        instance.process_step_options(self.request, self.session, self.context, self.resource, self.step, None, None)

        self.assertIn('map_view', self.context)
        self.assertIn('layer_groups', self.context)
        self.assertIn('can_run_workflows', self.context)
        self.assertTrue(self.context['can_run_workflows'])

    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=True)
    @mock.patch.object(MapView, 'get_map_manager')
    def test_process_step_options__read_only(self, mock_get_map_manager, _):
        map_view = MapView()
        mock_get_map_manager.return_value = map_view
        instance = SpatialCondorJobMWV()
        instance.map_type = 'tethys_map_view'
        instance.process_step_options(self.request, self.session, self.context, self.resource, self.step, None, None)

        self.assertIn('map_view', self.context)
        self.assertIn('layer_groups', self.context)
        self.assertIn('can_run_workflows', self.context)
        self.assertFalse(self.context['can_run_workflows'])

    def test_on_get_step_pending(self):
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_PENDING)

        ret = SpatialCondorJobMWV().on_get_step(self.request, self.session, self.resource, self.workflow, self.step,
                                                None, None)

        self.assertEqual(None, ret)

    @mock.patch.object(SpatialCondorJobMWV, 'render_condor_jobs_table')
    def test_on_get_step_not_pending(self, mock_rcjt):
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_COMPLETE)

        SpatialCondorJobMWV().on_get_step(self.request, self.session, self.resource, self.workflow, self.step,
                                          None, None)

        mock_rcjt.assert_called_with(self.request, self.session, self.resource, self.workflow, self.step, None, None)

    @mock.patch.object(ResourceWorkflowView, 'workflow_locked_for_request_user', return_value=False)
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.render')
    @mock.patch('tethysext.atcore.controllers.resource_workflows.workflow_view.get_active_app')
    @mock.patch.object(AppUsersViewMixin, 'get_app')
    def test_render_condor_jobs_table(self, mock_get_app, mock_get_active_app, mock_render, _, __):
        app = mock.MagicMock()
        job_manager = mock.MagicMock()
        job_manager.get_job.return_value = mock.MagicMock()
        app.get_job_manager.return_value = job_manager
        mock_get_app.return_value = app

        active_app = mock.MagicMock()
        active_app.url_namespace = 'app_namespace'
        mock_get_active_app.return_value = active_app

        self.request.user.is_anonymous = False
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_COMPLETE)

        SpatialCondorJobMWV().render_condor_jobs_table(self.request, self.session, self.resource, self.workflow,
                                                       self.step, None, None)

        arg_call_list = mock_render.call_args_list[0][0][2]
        self.assertEqual(self.resource, arg_call_list['resource'])
        self.assertEqual(self.workflow, arg_call_list['workflow'])
        self.assertIn('steps', arg_call_list)
        self.assertIn('current_step', arg_call_list)
        self.assertIn('next_step', arg_call_list)
        self.assertIn('previous_step', arg_call_list)
        self.assertEqual('app_namespace:generic_workflow_workflow_step', arg_call_list['step_url_name'])
        self.assertIn('next_title', arg_call_list)
        self.assertIn('finish_title', arg_call_list)
        self.assertIn('previous_title', arg_call_list)
        self.assertIn('back_url', arg_call_list)
        self.assertIn('nav_title', arg_call_list)
        self.assertIn('nav_subtitle', arg_call_list)
        self.assertIn('jobs_table', arg_call_list)
        self.assertEqual(1, len(arg_call_list['jobs_table']['jobs']))
        self.assertTrue(arg_call_list['can_run_workflows'])

    @mock.patch.object(ResourceWorkflowView, 'workflow_locked_for_request_user', return_value=False)
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=True)
    @mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.render')
    @mock.patch('tethysext.atcore.controllers.resource_workflows.workflow_view.get_active_app')
    @mock.patch.object(AppUsersViewMixin, 'get_app')
    def test_render_condor_jobs_table__read_only(self, mock_get_app, mock_get_active_app, mock_render, _, __):
        app = mock.MagicMock()
        job_manager = mock.MagicMock()
        job_manager.get_job.return_value = mock.MagicMock()
        app.get_job_manager.return_value = job_manager
        mock_get_app.return_value = app

        active_app = mock.MagicMock()
        active_app.url_namespace = 'app_namespace'
        mock_get_active_app.return_value = active_app

        self.request.user.is_anonymous = False
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_COMPLETE)

        SpatialCondorJobMWV().render_condor_jobs_table(self.request, self.session, self.resource, self.workflow,
                                                       self.step, None, None)

        arg_call_list = mock_render.call_args_list[0][0][2]
        self.assertEqual(self.resource, arg_call_list['resource'])
        self.assertEqual(self.workflow, arg_call_list['workflow'])
        self.assertIn('steps', arg_call_list)
        self.assertIn('current_step', arg_call_list)
        self.assertIn('next_step', arg_call_list)
        self.assertIn('previous_step', arg_call_list)
        self.assertEqual('app_namespace:generic_workflow_workflow_step', arg_call_list['step_url_name'])
        self.assertIn('next_title', arg_call_list)
        self.assertIn('finish_title', arg_call_list)
        self.assertIn('previous_title', arg_call_list)
        self.assertIn('back_url', arg_call_list)
        self.assertIn('nav_title', arg_call_list)
        self.assertIn('nav_subtitle', arg_call_list)
        self.assertIn('jobs_table', arg_call_list)
        self.assertEqual(1, len(arg_call_list['jobs_table']['jobs']))
        self.assertFalse(arg_call_list['can_run_workflows'])

    @mock.patch.object(ResourceWorkflowView, 'workflow_locked_for_request_user', return_value=False)
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.render')
    @mock.patch('tethysext.atcore.controllers.resource_workflows.workflow_view.get_active_app')
    @mock.patch.object(AppUsersViewMixin, 'get_app')
    def test_render_condor_jobs_table__job_row_missing(self, mock_get_app, mock_get_active_app, mock_render, _, __):
        app = mock.MagicMock()
        job_manager = mock.MagicMock()
        job_manager.get_job.return_value = None
        app.get_job_manager.return_value = job_manager
        mock_get_app.return_value = app

        active_app = mock.MagicMock()
        active_app.url_namespace = 'app_namespace'
        mock_get_active_app.return_value = active_app

        self.request.user.is_anonymous = False
        self.step.set_attribute('condor_job_id', 'deleted-job-123')
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_COMPLETE)

        SpatialCondorJobMWV().render_condor_jobs_table(self.request, self.session, self.resource, self.workflow,
                                                       self.step, None, None)

        arg_call_list = mock_render.call_args_list[0][0][2]
        self.assertIn('jobs_table', arg_call_list)
        self.assertEqual(0, len(arg_call_list['jobs_table']['jobs']))

    def _stored_step(self, status):
        """A step with the given status that is in the database (the step setUp builds holds mocks, so it is not)."""
        workflow = ResourceWorkflow(name='stranded')
        workflow.resource = Resource(name='stranded')
        step = ResourceWorkflowStep(name='run', help='', order=1)
        step.set_status(ResourceWorkflowStep.ROOT_STATUS_KEY, status)
        workflow.steps.append(step)
        self.session.add(workflow)
        self.session.commit()
        return step

    def _status_in_database(self, step):
        self.session.expire_all()
        return self.session.query(ResourceWorkflowStep).get(step.id).get_status(ResourceWorkflowStep.ROOT_STATUS_KEY)

    def test_fail_step_stranded_by_its_job__dag_ended(self):
        for job_status in ('Complete', 'Aborted'):
            with self.subTest(job_status=job_status):
                step = self._stored_step(ResourceWorkflowStep.STATUS_WORKING)
                job = mock.MagicMock(id=7, status=job_status)

                ret = SpatialCondorJobMWV.fail_step_stranded_by_its_job(self.session, step, job)

                self.assertTrue(ret)
                self.assertEqual(ResourceWorkflowStep.STATUS_FAILED, self._status_in_database(step))

    def test_fail_step_stranded_by_its_job__dag_not_known_to_have_ended(self):
        # Error is also what Tethys stores when the status check itself failed
        for job_status in ('Pending', 'Submitted', 'Running', 'Various', 'Error'):
            with self.subTest(job_status=job_status):
                step = self._stored_step(ResourceWorkflowStep.STATUS_WORKING)
                job = mock.MagicMock(id=7, status=job_status)

                ret = SpatialCondorJobMWV.fail_step_stranded_by_its_job(self.session, step, job)

                self.assertFalse(ret)
                self.assertEqual(ResourceWorkflowStep.STATUS_WORKING, self._status_in_database(step))

    def test_fail_step_stranded_by_its_job__step_not_working(self):
        for step_status in (ResourceWorkflowStep.STATUS_COMPLETE, ResourceWorkflowStep.STATUS_FAILED,
                            ResourceWorkflowStep.STATUS_PENDING):
            with self.subTest(step_status=step_status):
                step = self._stored_step(step_status)
                job = mock.MagicMock(id=7, status='Complete')

                ret = SpatialCondorJobMWV.fail_step_stranded_by_its_job(self.session, step, job)

                self.assertFalse(ret)
                self.assertEqual(step_status, self._status_in_database(step))

    def test_fail_step_stranded_by_its_job__job_row_missing(self):
        step = self._stored_step(ResourceWorkflowStep.STATUS_WORKING)

        ret = SpatialCondorJobMWV.fail_step_stranded_by_its_job(self.session, step, None)

        self.assertFalse(ret)
        self.assertEqual(ResourceWorkflowStep.STATUS_WORKING, self._status_in_database(step))

    def test_fail_step_stranded_by_its_job__finalize_reported_meanwhile(self):
        step = self._stored_step(ResourceWorkflowStep.STATUS_COMPLETE)
        job = mock.MagicMock(id=7, status='Complete')

        # The page read WORKING; by the time the row is locked, finalize has committed COMPLETE
        with mock.patch.object(
            ResourceWorkflowStep, 'get_status',
            side_effect=[ResourceWorkflowStep.STATUS_WORKING, ResourceWorkflowStep.STATUS_COMPLETE]
        ):
            ret = SpatialCondorJobMWV.fail_step_stranded_by_its_job(self.session, step, job)

        self.assertFalse(ret)
        self.assertEqual(ResourceWorkflowStep.STATUS_COMPLETE, self._status_in_database(step))

    @mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.log')
    @mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.'
                'fail_step_left_working', side_effect=RuntimeError('lock not available'))
    def test_fail_step_stranded_by_its_job__write_fails(self, _, mock_log):
        step = self._stored_step(ResourceWorkflowStep.STATUS_WORKING)
        job = mock.MagicMock(id=7, status='Complete')

        ret = SpatialCondorJobMWV.fail_step_stranded_by_its_job(self.session, step, job)

        self.assertFalse(ret)
        mock_log.exception.assert_called_once()
        self.assertEqual(ResourceWorkflowStep.STATUS_WORKING, self._status_in_database(step))

    @mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.log')
    def test_fail_step_stranded_by_its_job__status_check_fails(self, mock_log):
        step = self._stored_step(ResourceWorkflowStep.STATUS_WORKING)
        job = mock.MagicMock(id=7)
        type(job).status = mock.PropertyMock(side_effect=RuntimeError('scheduler unreachable'))

        ret = SpatialCondorJobMWV.fail_step_stranded_by_its_job(self.session, step, job)

        self.assertFalse(ret)
        mock_log.exception.assert_called_once()
        self.assertEqual(ResourceWorkflowStep.STATUS_WORKING, self._status_in_database(step))

    @mock.patch.object(SpatialCondorJobMWV, 'fail_step_stranded_by_its_job')
    @mock.patch.object(ResourceWorkflowView, 'workflow_locked_for_request_user', return_value=False)
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.render')
    @mock.patch('tethysext.atcore.controllers.resource_workflows.workflow_view.get_active_app')
    @mock.patch.object(AppUsersViewMixin, 'get_app')
    def test_render_condor_jobs_table__checks_for_a_stranded_step(self, mock_get_app, mock_get_active_app, _, __,
                                                                  ___, mock_fail_stranded):
        app = mock.MagicMock()
        step_job = mock.MagicMock()
        app.get_job_manager.return_value.get_job.return_value = step_job
        mock_get_app.return_value = app
        mock_get_active_app.return_value = mock.MagicMock(url_namespace='app_namespace')
        self.request.user.is_anonymous = False
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_WORKING)

        SpatialCondorJobMWV().render_condor_jobs_table(self.request, self.session, self.resource, self.workflow,
                                                       self.step, None, None)

        mock_fail_stranded.assert_called_once_with(self.session, self.step, step_job)

    def test_process_step_data_not_next(self):
        self.request.POST = {}

        ret = SpatialCondorJobMWV().process_step_data(self.request, self.session, self.step, self.resource,
                                                      self.current_url, self.prev_url, self.next_url)

        self.assertEqual(self.prev_url, ret.url)
        self.assertTrue(set({'Location': self.prev_url}.items()).issubset(set(ret.headers.items())))

    def test_process_step_data_working(self):
        self.request.POST = {'next-submit': True}
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_WORKING)

        ret = SpatialCondorJobMWV().process_step_data(self.request, self.session, self.step, self.resource,
                                                      self.current_url, self.prev_url, self.next_url)

        msg_call_args = self.mock_message.warning.call_args_list
        self.assertEqual('Please wait for the job to finish running before proceeding.', msg_call_args[0][0][1])
        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    def test_process_step_data_failed(self):
        self.request.POST = {'next-submit': True}
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_FAILED)

        ret = SpatialCondorJobMWV().process_step_data(self.request, self.session, self.step, self.resource,
                                                      self.current_url, self.prev_url, self.next_url)

        msg_call_args = self.mock_message.error.call_args_list
        self.assertEqual('The job did not finish successfully. Please press "Rerun" to try again.',
                         msg_call_args[0][0][1])
        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    def test_process_step_data_pending(self):
        self.request.POST = {'next-submit': True}
        self.step.set_status(SpatialDatasetRWS.ROOT_STATUS_KEY, SpatialDatasetRWS.STATUS_PENDING)

        ret = SpatialCondorJobMWV().process_step_data(self.request, self.session, self.step, self.resource,
                                                      self.current_url, self.prev_url, self.next_url)

        msg_call_args = self.mock_message.info.call_args_list
        self.assertEqual('Please press "Run" to continue.', msg_call_args[0][0][1])
        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    def test_run_job__submit_not_in_POST_params(self):
        ret = SpatialCondorJobMWV().run_job(self.request, self.session, self.resource, self.workflow.id, self.step.id)

        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    @mock.patch.object(WorkflowViewMixin, 'get_workflow', return_value=None)
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=True)
    @mock.patch('tethysext.atcore.controllers.resource_workflows.mixins.WorkflowViewMixin.get_step')
    def test_run_job__read_only(self, mock_get_step, _, __):
        mock_get_step.return_value = self.step
        self.request.POST['run-submit'] = True
        self.request.POST['rerun-submit'] = True
        self.mock_active_role.return_value = False

        ret = SpatialCondorJobMWV().run_job(self.request, self.session, self.resource, self.workflow.id, self.step.id)

        msg_call_args = self.mock_message.warning.call_args_list
        self.assertEqual('You do not have permission to run this workflow.', msg_call_args[0][0][1])
        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    @mock.patch.object(WorkflowViewMixin, 'get_workflow', return_value=None)
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    def test_run_job_no_schedule_name(self, _, __):
        self.request.POST['run-submit'] = True
        self.request.POST['rerun-submit'] = True

        try:
            SpatialCondorJobMWV().run_job(self.request, self.session, self.resource, self.workflow.id, self.step.id)
            self.assertTrue(False)  # This line should not be reached
        except RuntimeError as e:
            self.assertEqual('Improperly configured SpatialCondorJobRWS: no "scheduler" option supplied.', str(e))

    @mock.patch.object(WorkflowViewMixin, 'get_workflow', return_value=None)
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    def test_run_job_no_jobs(self, _, __):
        self.request.POST['run-submit'] = True
        self.request.POST['rerun-submit'] = True
        self.step.options['scheduler'] = 'my_schedule'

        try:
            SpatialCondorJobMWV().run_job(self.request, self.session, self.resource, self.workflow.id, self.step.id)
            self.assertTrue(False)  # This line should not be reached
        except RuntimeError as e:
            self.assertEqual('Improperly configured SpatialCondorJobRWS: no "jobs" option supplied.', str(e))

    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'run_job')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'prepare')
    @mock.patch.object(SpatialCondorJobMWV, 'get_working_directory')
    @mock.patch.object(MapView, 'get_map_manager')
    @mock.patch('tethysext.atcore.services.workflow_manager.condor_workflow_manager.ModelDatabase')
    def test_run_job(self, mock_get_map_manager, mock_get_working_dir, mock_prepare, mock_run_job, _,
                     mock_ModelDatabase):
        map_manager = mock.MagicMock(
            spec=MapManagerBase,
            spatial_manager=mock.MagicMock(
                gs_engine=mock.MagicMock(
                    username='Faxy',
                    password='Bear',
                    endpoint='http://localhost:8181/geoserver/rest',
                    public_endpoint='http://localhost:8181/geoserver/rest'
                )
            )
        )
        mock_ModelDatabase.return_value = mock.MagicMock(db_url='fake_db_url')

        mock_get_map_manager.return_value = map_manager
        mock_get_working_dir.return_value = os.path.join(self.working_dir_path, 'working_dir')
        mock_prepare.return_value = self.workflow.id
        mock_run_job.return_value = str(self.workflow.id)

        session = mock.MagicMock()
        self.step.workflow = mock.MagicMock()
        self.step.workflow.resource = self.resource
        user = UserFactory()
        self.request.user = user
        self.request.POST['run-submit'] = True
        self.request.POST['rerun-submit'] = True
        self.step.options['scheduler'] = 'my_schedule'
        job = {
            'name': 'base_scenario',
            'condorpy_template_name': 'vanilla_transfer_files',
            'remote_input_files': [None],
            'attributes': {
                'executable': 'run_base_scenario.py',
                'transfer_output_files': ['gssha_files', 'base_ohl_series.json']
            }
        }
        self.step.options['jobs'] = [job]

        ret = SpatialCondorJobMWV().run_job(self.request, session, self.resource, self.workflow.id, self.step.id)

        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    @mock.patch.object(AppUsersViewMixin, 'get_app')
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch('tethysext.atcore.controllers.resource_workflows.mixins.WorkflowViewMixin.get_step')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'run_job')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'prepare')
    @mock.patch.object(SpatialCondorJobMWV, 'get_working_directory')
    @mock.patch.object(MapView, 'get_map_manager')
    @mock.patch('tethysext.atcore.services.workflow_manager.condor_workflow_manager.ModelDatabase')
    def test_run_job__submission_failure_does_not_strand_the_step(
            self, mock_model_db, mock_get_map_manager, mock_get_working_dir, mock_prepare, mock_run_job,
            mock_get_step, mock_is_read_only, mock_get_app):
        """The step state is committed before submission, so a failed submit has to undo it.

        Otherwise the step sits in WORKING waiting on a job that was never submitted, and the
        view refuses to let the user advance.
        """
        map_manager = mock.MagicMock(
            spec=MapManagerBase,
            spatial_manager=mock.MagicMock(
                gs_engine=mock.MagicMock(
                    username='Faxy', password='Bear',
                    endpoint='http://localhost:8181/geoserver/rest',
                    public_endpoint='http://localhost:8181/geoserver/rest',
                )
            )
        )
        mock_model_db.return_value = mock.MagicMock(db_url='fake_db_url')
        mock_get_map_manager.return_value = map_manager
        mock_get_working_dir.return_value = os.path.join(self.working_dir_path, 'working_dir')
        mock_prepare.return_value = self.workflow.id
        mock_run_job.side_effect = RuntimeError('scheduler unreachable')
        mock_get_step.return_value = self.step

        # Distinct from STATUS_PENDING, which is the restore's fallback -- otherwise the
        # assertion below cannot tell a real restore from the fallback firing.
        self.step.set_status(self.step.ROOT_STATUS_KEY, self.step.STATUS_COMPLETE)
        self.step.set_attribute(self.step.ATTR_STATUS_MESSAGE, 'previous message')
        # No condor_job_id: a previous id sends run_job() down the delete-previous-job
        # branch, which chdirs into a workspace this test has no reason to create. The
        # pre-submission block sets the id from the prepared job anyway, so asserting it
        # is None below still proves the restore ran.

        session = mock.MagicMock()
        self.step.workflow = mock.MagicMock()
        self.step.workflow.resource = self.resource
        self.request.user = UserFactory()
        self.request.POST['run-submit'] = True
        self.request.POST['rerun-submit'] = True
        self.step.options['scheduler'] = 'my_schedule'
        self.step.options['jobs'] = [{
            'name': 'base_scenario',
            'condorpy_template_name': 'vanilla_transfer_files',
            'remote_input_files': [None],
            'attributes': {
                'executable': 'run_base_scenario.py',
                'transfer_output_files': ['gssha_files', 'base_ohl_series.json'],
            },
        }]

        with self.assertRaises(RuntimeError):
            SpatialCondorJobMWV().run_job(
                self.request, session, self.resource, self.workflow.id, self.step.id,
            )

        # Each of these is set by the pre-submission block to something different, so they
        # all fail if the restore is removed. The status store is deliberately not asserted
        # on: the pre-submission block clears it unconditionally, so its final value is the
        # same whether the restore ran or not.
        self.assertEqual(self.step.STATUS_COMPLETE, self.step.get_status(self.step.ROOT_STATUS_KEY))
        self.assertEqual('previous message', self.step.get_attribute(self.step.ATTR_STATUS_MESSAGE))
        self.assertIsNone(self.step.get_attribute('condor_job_id'))
        # Downstream results must survive a run that never started.
        self.step.workflow.reset_next_steps.assert_not_called()

    @mock.patch.object(AppUsersViewMixin, 'get_app')
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch('tethysext.atcore.controllers.resource_workflows.mixins.WorkflowViewMixin.get_step')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'run_job')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'prepare')
    @mock.patch.object(SpatialCondorJobMWV, 'get_working_directory')
    @mock.patch.object(MapView, 'get_map_manager')
    @mock.patch('tethysext.atcore.services.workflow_manager.condor_workflow_manager.ModelDatabase')
    def test_run_job__submission_recorded_as_err_is_treated_as_failure(
            self, mock_model_db, mock_get_map_manager, mock_get_working_dir, mock_prepare, mock_run_job,
            mock_get_step, mock_is_read_only, mock_get_app):
        """TethysJob.execute() swallows submission errors and records ERR without raising.

        Catching exceptions alone therefore misses the ordinary failure, which is what left
        the step stranded in WORKING.
        """
        map_manager = mock.MagicMock(
            spec=MapManagerBase,
            spatial_manager=mock.MagicMock(
                gs_engine=mock.MagicMock(
                    username='Faxy', password='Bear',
                    endpoint='http://localhost:8181/geoserver/rest',
                    public_endpoint='http://localhost:8181/geoserver/rest',
                )
            )
        )
        mock_model_db.return_value = mock.MagicMock(db_url='fake_db_url')
        mock_get_map_manager.return_value = map_manager
        mock_get_working_dir.return_value = os.path.join(self.working_dir_path, 'working_dir')
        mock_prepare.return_value = self.workflow.id
        mock_get_step.return_value = self.step

        # run_job returns normally, exactly as it does when execute() absorbed the error.
        mock_run_job.return_value = str(self.workflow.id)

        self.step.set_status(self.step.ROOT_STATUS_KEY, self.step.STATUS_COMPLETE)
        # See the note in test_run_job__submission_failure_does_not_strand_the_step: a
        # previous condor_job_id would route through the delete-previous-job branch.

        session = mock.MagicMock()
        self.step.workflow = mock.MagicMock()
        self.step.workflow.resource = self.resource
        self.request.user = UserFactory()
        self.request.POST['run-submit'] = True
        self.request.POST['rerun-submit'] = True
        self.step.options['scheduler'] = 'my_schedule'
        self.step.options['jobs'] = [{
            'name': 'base_scenario',
            'condorpy_template_name': 'vanilla_transfer_files',
            'remote_input_files': [None],
            'attributes': {
                'executable': 'run_base_scenario.py',
                'transfer_output_files': ['gssha_files', 'base_ohl_series.json'],
            },
        }]

        with mock.patch.object(SpatialCondorJobMWV, 'job_was_submitted', return_value=False):
            with self.assertRaises(RuntimeError):
                SpatialCondorJobMWV().run_job(
                    self.request, session, self.resource, self.workflow.id, self.step.id,
                )

        self.assertEqual(self.step.STATUS_COMPLETE, self.step.get_status(self.step.ROOT_STATUS_KEY))
        self.assertIsNone(self.step.get_attribute('condor_job_id'))
        self.step.workflow.reset_next_steps.assert_not_called()

    def test_job_was_submitted(self):
        def manager(**workflow_attrs):
            workflow_attrs.setdefault('cluster_id', 0)
            return mock.MagicMock(workflow=mock.MagicMock(**workflow_attrs))

        self.assertTrue(SpatialCondorJobMWV.job_was_submitted(manager(_status='SUB')))
        self.assertFalse(SpatialCondorJobMWV.job_was_submitted(manager(_status='ERR')))
        self.assertFalse(SpatialCondorJobMWV.job_was_submitted(manager(_status='ABT')))

    def test_job_was_submitted__cluster_id_wins_over_a_recorded_error(self):
        """CondorBase._execute() submits and then saves; only the save has to fail for the
        job to be recorded ERR while the DAG is genuinely running. Reporting that as
        'not submitted' would orphan it."""
        manager = mock.MagicMock(workflow=mock.MagicMock(_status='ERR', cluster_id=4211))

        self.assertTrue(SpatialCondorJobMWV.job_was_submitted(manager))

    def test_job_was_submitted__no_workflow_is_not_a_failed_submission(self):
        """The manager holds workflow=None until prepare() populates it, so None means
        preparation did not run -- not that the scheduler refused the job."""
        self.assertTrue(SpatialCondorJobMWV.job_was_submitted(mock.MagicMock(workflow=None)))

    @mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.log')
    def test_restore_step_after_failed_submission__commit_failure_is_logged_not_raised(self, mock_log):
        """The caller is about to raise the submission error; cleanup must not replace it."""
        session = mock.MagicMock()
        session.commit.side_effect = RuntimeError('database gone')

        SpatialCondorJobMWV.restore_step_after_failed_submission(
            session, self.step, self.step.STATUS_COMPLETE, 'previous message',
        )

        session.rollback.assert_called_once()
        # A step that could not be restored is left mid-run; that has to be visible.
        mock_log.exception.assert_called_once()

    @mock.patch.object(AppUsersViewMixin, 'get_app')
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'run_job')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'prepare')
    @mock.patch.object(SpatialCondorJobMWV, 'get_working_directory')
    @mock.patch.object(MapView, 'get_map_manager')
    @mock.patch('tethysext.atcore.services.workflow_manager.condor_workflow_manager.ModelDatabase')
    def test_run_job__deletes_previous_job(self, mock_model_db, mock_get_map_manager, mock_get_working_dir,
                                           mock_prepare, mock_run_job, mock_is_read_only, mock_get_app):
        previous_job_id = 'old-job-abc-123'
        mock_previous_job = mock.MagicMock()
        mock_job_manager = mock.MagicMock()
        mock_job_manager.get_job.return_value = mock_previous_job
        mock_app = mock.MagicMock()
        mock_app.get_job_manager.return_value = mock_job_manager
        mock_get_app.return_value = mock_app

        mock_model_db.return_value = mock.MagicMock(db_url='fake_db_url')
        mock_get_map_manager.return_value = mock.MagicMock(
            spec=MapManagerBase,
            spatial_manager=mock.MagicMock(gs_engine=mock.MagicMock())
        )
        working_dir = os.path.join(self.working_dir_path, 'working_dir')
        mock_get_working_dir.return_value = working_dir
        mock_prepare.return_value = self.workflow.id

        session = mock.MagicMock()
        self.step.workflow = mock.MagicMock()
        self.step.workflow.resource = self.resource
        self.step.set_attribute('condor_job_id', previous_job_id)
        self.request.user = UserFactory()
        self.request.POST['run-submit'] = True
        self.step.options['scheduler'] = 'my_schedule'
        self.step.options['jobs'] = [{
            'name': 'base_scenario',
            'condorpy_template_name': 'vanilla_transfer_files',
            'remote_input_files': [None],
            'attributes': {'executable': 'run.py', 'transfer_output_files': []}
        }]

        with mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.os.chdir') as mock_chdir:  # noqa: E501
            ret = SpatialCondorJobMWV().run_job(self.request, session, self.resource, self.workflow.id, self.step.id)

        mock_job_manager.get_job.assert_called_once_with(job_id=previous_job_id)
        mock_previous_job.delete.assert_called_once()
        mock_chdir.assert_called_once_with(working_dir)
        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    @mock.patch.object(AppUsersViewMixin, 'get_app')
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'run_job')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'prepare')
    @mock.patch.object(SpatialCondorJobMWV, 'get_working_directory')
    @mock.patch.object(MapView, 'get_map_manager')
    @mock.patch('tethysext.atcore.services.workflow_manager.condor_workflow_manager.ModelDatabase')
    def test_run_job__no_previous_job_id(self, mock_model_db, mock_get_map_manager, mock_get_working_dir,
                                         mock_prepare, mock_run_job, mock_is_read_only, mock_get_app):
        mock_job_manager = mock.MagicMock()
        mock_app = mock.MagicMock()
        mock_app.get_job_manager.return_value = mock_job_manager
        mock_get_app.return_value = mock_app

        mock_model_db.return_value = mock.MagicMock(db_url='fake_db_url')
        mock_get_map_manager.return_value = mock.MagicMock(
            spec=MapManagerBase,
            spatial_manager=mock.MagicMock(gs_engine=mock.MagicMock())
        )
        mock_get_working_dir.return_value = os.path.join(self.working_dir_path, 'working_dir')
        mock_prepare.return_value = self.workflow.id

        session = mock.MagicMock()
        self.step.workflow = mock.MagicMock()
        self.step.workflow.resource = self.resource
        # condor_job_id is not set on the step (first run)
        self.request.user = UserFactory()
        self.request.POST['run-submit'] = True
        self.step.options['scheduler'] = 'my_schedule'
        self.step.options['jobs'] = [{
            'name': 'base_scenario',
            'condorpy_template_name': 'vanilla_transfer_files',
            'remote_input_files': [None],
            'attributes': {'executable': 'run.py', 'transfer_output_files': []}
        }]

        ret = SpatialCondorJobMWV().run_job(self.request, session, self.resource, self.workflow.id, self.step.id)

        mock_job_manager.get_job.assert_not_called()
        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    @mock.patch.object(AppUsersViewMixin, 'get_app')
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'run_job')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'prepare')
    @mock.patch.object(SpatialCondorJobMWV, 'get_working_directory')
    @mock.patch.object(MapView, 'get_map_manager')
    @mock.patch('tethysext.atcore.services.workflow_manager.condor_workflow_manager.ModelDatabase')
    def test_run_job__previous_job_already_gone(self, mock_model_db, mock_get_map_manager, mock_get_working_dir,
                                                mock_prepare, mock_run_job, mock_is_read_only, mock_get_app):
        previous_job_id = 'stale-job-xyz-999'
        mock_job_manager = mock.MagicMock()
        mock_job_manager.get_job.return_value = None  # job no longer exists in Tethys
        mock_app = mock.MagicMock()
        mock_app.get_job_manager.return_value = mock_job_manager
        mock_get_app.return_value = mock_app

        mock_model_db.return_value = mock.MagicMock(db_url='fake_db_url')
        mock_get_map_manager.return_value = mock.MagicMock(
            spec=MapManagerBase,
            spatial_manager=mock.MagicMock(gs_engine=mock.MagicMock())
        )
        mock_get_working_dir.return_value = os.path.join(self.working_dir_path, 'working_dir')
        mock_prepare.return_value = self.workflow.id

        session = mock.MagicMock()
        self.step.workflow = mock.MagicMock()
        self.step.workflow.resource = self.resource
        self.step.set_attribute('condor_job_id', previous_job_id)
        self.request.user = UserFactory()
        self.request.POST['rerun-submit'] = True
        self.step.options['scheduler'] = 'my_schedule'
        self.step.options['jobs'] = [{
            'name': 'base_scenario',
            'condorpy_template_name': 'vanilla_transfer_files',
            'remote_input_files': [None],
            'attributes': {'executable': 'run.py', 'transfer_output_files': []}
        }]

        with mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.os.chdir'):  # noqa: E501
            ret = SpatialCondorJobMWV().run_job(self.request, session, self.resource, self.workflow.id, self.step.id)

        mock_job_manager.get_job.assert_called_once_with(job_id=previous_job_id)
        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    @mock.patch.object(AppUsersViewMixin, 'get_app')
    @mock.patch.object(ResourceWorkflowView, 'is_read_only', return_value=False)
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'run_job')
    @mock.patch.object(ResourceWorkflowCondorJobManager, 'prepare')
    @mock.patch.object(SpatialCondorJobMWV, 'get_working_directory')
    @mock.patch.object(MapView, 'get_map_manager')
    @mock.patch('tethysext.atcore.services.workflow_manager.condor_workflow_manager.ModelDatabase')
    def test_run_job__previous_job_deleted_concurrently(self, mock_model_db, mock_get_map_manager,
                                                        mock_get_working_dir, mock_prepare, mock_run_job,
                                                        mock_is_read_only, mock_get_app):
        previous_job_id = 'racing-job-abc-456'
        mock_previous_job = mock.MagicMock()
        mock_previous_job.delete.side_effect = ObjectDoesNotExist('TethysJob matching query does not exist.')
        mock_job_manager = mock.MagicMock()
        mock_job_manager.get_job.return_value = mock_previous_job
        mock_app = mock.MagicMock()
        mock_app.get_job_manager.return_value = mock_job_manager
        mock_get_app.return_value = mock_app

        mock_model_db.return_value = mock.MagicMock(db_url='fake_db_url')
        mock_get_map_manager.return_value = mock.MagicMock(
            spec=MapManagerBase,
            spatial_manager=mock.MagicMock(gs_engine=mock.MagicMock())
        )
        mock_get_working_dir.return_value = os.path.join(self.working_dir_path, 'working_dir')
        mock_prepare.return_value = self.workflow.id

        session = mock.MagicMock()
        self.step.workflow = mock.MagicMock()
        self.step.workflow.resource = self.resource
        self.step.set_attribute('condor_job_id', previous_job_id)
        self.request.user = UserFactory()
        self.request.POST['rerun-submit'] = True
        self.step.options['scheduler'] = 'my_schedule'
        self.step.options['jobs'] = [{
            'name': 'base_scenario',
            'condorpy_template_name': 'vanilla_transfer_files',
            'remote_input_files': [None],
            'attributes': {'executable': 'run.py', 'transfer_output_files': []}
        }]

        with mock.patch('tethysext.atcore.controllers.resource_workflows.map_workflows.spatial_condor_job_mwv.os.chdir'):  # noqa: E501
            ret = SpatialCondorJobMWV().run_job(self.request, session, self.resource, self.workflow.id, self.step.id)

        mock_previous_job.delete.assert_called_once()
        mock_run_job.assert_called_once()
        self.assertIsInstance(ret, HttpResponseRedirect)
        self.assertEqual(self.request.path, ret.url)

    def test_get_working_directory(self):
        user = UserFactory()
        self.request.user = user
        app = TethysAppBase()
        app.get_user_workspace = mock.MagicMock(return_value=TethysWorkspace('user_workspace'))

        path = SpatialCondorJobMWV().get_working_directory(self.request, app)

        self.assertEqual('user_workspace', path)

    @mock.patch('tethysext.atcore.models.app_users.resource_workflow.ResourceWorkflow.get_previous_steps')
    def test_serialize_parameters(self, mock_get_prev_steps):
        mock_get_prev_steps.return_value = [self.step]

        ret = SpatialCondorJobMWV().serialize_parameters(self.step)

        self.assertEqual('{"name1": {"type": "spatial_dataset_workflow_step", "name": "name1", "help": "help1", '
                         '"parameters": {"datasets": {}}}}', ret)
